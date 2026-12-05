%% SPDX-License-Identifier: Apache-2.0
-module(counter_service).
-behaviour(application).
-behaviour(supervisor).
-export([start/2,stop/1,init/1]).

start(normal,[]) ->
    {ok,Initial} = application:get_env(initial),
    Offset = case os:getenv("COUNTER_OFFSET") of
        false -> 0;
        Text -> list_to_integer(Text)
    end,
    {ok,Sup} = supervisor:start_link({local,counter_service_sup},?MODULE,Initial+Offset),
    lists:foreach(fun(N) -> gen_server:call(counter_worker,{add,N}) end,lists:seq(1,100)),
    Total = gen_server:call(counter_worker,get),
    io:format("counter_service ready total=~B env=~B~n",[Total,Offset]),
    ok = logger:warning("counter_service started"),
    {ok,Sup}.

stop(_) -> ok.

init(Initial) ->
    {ok,{#{strategy=>one_for_one,intensity=>3,period=>5},
         [#{id=>counter,start=>{counter_worker,start_link,[Initial]},
            restart=>permanent,shutdown=>2000,type=>worker,modules=>[counter_worker]}]}}.
